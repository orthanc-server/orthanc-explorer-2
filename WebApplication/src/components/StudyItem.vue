<script>
import SeriesList from "./SeriesList.vue"
import StudyDetails from "./StudyDetails.vue";
import { mapState } from "vuex"
import api from "../orthancApi";
import dateHelpers from "../helpers/date-helpers"
import SourceType from '../helpers/source-type';
import SelectionStatus from "../helpers/selection-status.js";
import resourceHelpers from "../helpers/resource-helpers";
import TokenLinkButton from "./TokenLinkButton.vue";
import { useIsMobileAny, useIsMobileNarrow, useIsMobileWide } from "../helpers/media-helpers";

// expanded state must survive a view-mode switch: the table view (desktop / mobile-wide)
// and the card view (mobile-narrow) are rendered by two different v-for loops in StudyList,
// so crossing the breakpoint unmounts these components and creates new ones.
const expandedStudies = new Set();


export default {
    props: {
        "studyId": String
    },
    emits: ["deletedStudy"],
    data() {
        return {
            study: {},
            loaded: false,
            expanded: expandedStudies.has(this.studyId),
            pdfReports: [],
            isMobileAny: useIsMobileAny(),
            isMobileNarrow: useIsMobileNarrow(),
            isMobileWide: useIsMobileWide(),
        };
    },
    created() {
        this.messageBus.on('added-series-to-study-' + this.studyId, () => { this.reloadStudy(this.studyId) });
        this.messageBus.on('deleted-series-from-study-' + this.studyId, () => { this.reloadStudy(this.studyId) });
        this.messageBus.on('study-updated-' + this.studyId, () => { this.reloadStudy(this.studyId) });
        this.messageBus.on('study-labels-updated-in-labels-editor-' + this.studyId, () => { this.reloadStudy(this.studyId) });
    },
    async mounted() {
        this.study = this.studies.filter(s => s["ID"] == this.studyId)[0];
        this.loaded = true;
        this.seriesIds = this.study.Series;

        for (const [k, v] of Object.entries(this.$route.query)) {
            if (k === 'expand') {
                if (['study', 'series', 'instance'].indexOf(v) != -1) {
                    this.expanded = true;
                }
            }
        }

        if (this.hasPdfReportIcon) {
            let instances = await api.getStudyInstancesExpanded(this.study.ID, ["SOPClassUID", "SeriesDate", "SeriesDescription"]);
            for (let instance of instances) {
                if (instance.RequestedTags.SOPClassUID == "1.2.840.10008.5.1.4.1.1.104.1") {
                    let titles = [];
                    if (instance.RequestedTags.SeriesDate) {
                        titles.push(dateHelpers.formatDateForDisplay(instance.RequestedTags.SeriesDate, this.uiOptions.DateFormat));
                    }
                    if (instance.RequestedTags.SeriesDescription) {
                        titles.push(instance.RequestedTags.SeriesDescription);
                    }

                    this.pdfReports.push({
                        'url': api.getInstancePdfUrl(instance.ID),
                        'title': titles.join(' - '),
                        'id': instance.ID
                    });
                }
            }
        }

    },
    methods: {
        onDeletedStudy(studyId) {
            this.$emit("deletedStudy", this.studyId);
        },
        async reloadStudy(studyId) {
            // console.log("StudyItem: reloadStudy", studyId);
            await this.$store.dispatch('studies/reloadStudy', {
                'studyId': studyId,
                'study': await api.getStudy(studyId)
            })
            this.study = this.studies.filter(s => s["ID"] == this.studyId)[0];
            // console.log("StudyItem: study reloaded ", this.study.Labels);
        },
        async clickedSelect() {
            await this.$store.dispatch('selection/selectStudy', { studyId: this.studyId, isSelected: !this.isSelected }); // this.selected is the value before the click
        }
    },
    computed: {
        ...mapState({
            uiOptions: state => state.configuration.uiOptions,
            studies: state => state.studies.studies,
            studiesSourceType: state => state.studies.sourceType,
            allLabels: state => state.labels.allLabels
        }),
        isTableMode() {
            return !this.isMobileAny || this.isMobileWide;
        },
        isSelected() {
            return this.$store.getters['selection/getStudySelectionStatus'](this.studyId) != SelectionStatus.NOT_SELECTED;
        },
        isPartialySelected() {
            return this.$store.getters['selection/getStudySelectionStatus'](this.studyId) == SelectionStatus.PARTIAL;
        },
        modalitiesInStudyForDisplay() {
            if (this.study.RequestedTags.ModalitiesInStudy) {
                return this.study.RequestedTags.ModalitiesInStudy.split('\\').join(',');
            } else {
                return "";
            }
        },
        showLabels() {
            if (this.studiesSourceType == SourceType.LOCAL_ORTHANC) {
                return !this.expanded && ((this.allLabels && this.allLabels.length > 0));
            } else {
                return false;
            }
        },
        hasLabels() {
            return this.study && this.study.Labels && this.study.Labels.length > 0;
        },
        formattedPatientName() {
            return resourceHelpers.formatPatientName(this.study.PatientMainDicomTags.PatientName);
        },
        formattedPatientBirthDate() {
            return dateHelpers.formatDateForDisplay(this.study.PatientMainDicomTags.PatientBirthDate, this.uiOptions.DateFormat);
        },
        formattedStudyDate() {
            return dateHelpers.formatDateForDisplay(this.study.MainDicomTags.StudyDate, this.uiOptions.DateFormat);
        },
        seriesCount() {
            if (this.study.sourceType == SourceType.REMOTE_DICOM || this.study.sourceType == SourceType.REMOTE_DICOM_WEB) {
                return this.study.MainDicomTags.NumberOfStudyRelatedSeries;
            } else if (this.study.Series) {
                return this.study.Series.length;
            }
        },
        instancesCount() {
            if (this.study.RequestedTags) {
                return this.study.RequestedTags.NumberOfStudyRelatedInstances;
            }
        },
        seriesAndInstancesCount() {
            const seriesCount = this.seriesCount;
            const instancesCount = this.instancesCount;
            if (instancesCount) {
                return String(seriesCount) + "/" + String(instancesCount);
            } else {
                return seriesCount;
            }
        },
        hasPdfReportIconColumn() {
            return this.studiesSourceType == SourceType.LOCAL_ORTHANC && this.uiOptions.EnableReportQuickButton;
        },
        hasPdfReportIconPlaceholder() {
            return this.hasPdfReportIconColumn && !this.hasPdfReportIcon;
        },
        hasPdfReportIcon() {
            return this.studiesSourceType == SourceType.LOCAL_ORTHANC && this.uiOptions.EnableReportQuickButton && this.study.RequestedTags && this.study.RequestedTags.SOPClassesInStudy && this.study.RequestedTags.SOPClassesInStudy.indexOf("1.2.840.10008.5.1.4.1.1.104.1") != -1;
        },
        hasPrimaryViewerColumn() {
            return this.studiesSourceType == SourceType.LOCAL_ORTHANC && this.uiOptions.EnableViewerQuickButton;
        },
        hasPrimaryViewerIconPlaceholder() {
            return this.hasPrimaryViewerColumn && !this.hasPrimaryViewerIcon;
        },
        hasPrimaryViewerIcon() {
            return this.hasPrimaryViewerColumn && this.primaryViewerUrl;
        },
        primaryViewerUrl() {
            return resourceHelpers.getPrimaryViewerUrl("study", this.study.ID, this.study.MainDicomTags.StudyInstanceUID);
        },
        primaryViewerTokenType() {
            return resourceHelpers.getPrimaryViewerTokenType();
        },
        colSpanStudyDetails() {
            let span = this.uiOptions.StudyListColumns.length + 1; // +1 for the 'checkbox'
            if (this.hasPrimaryViewerColumn) {
                span++;
            }
            if (this.hasPdfReportIconColumn) {
                span++;
            }
            return span;
        }
    },
    watch: {
        // keep the expanded state in a module-level set so it survives
        // the unmount/remount that happens when switching view mode
        expanded(value) {
            if (value) {
                expandedStudies.add(this.studyId);
            } else {
                expandedStudies.delete(this.studyId);
            }
        }
    },
    components: { SeriesList, StudyDetails, TokenLinkButton }
}
</script>


<template>
    <div style="display: contents">
        <tbody v-if="isTableMode">
            <tr v-if="loaded"
                :class="{ 'study-row-collapsed': !expanded, 'study-row-expanded': expanded, 'study-row-show-labels': showLabels }">
                <td>
                    <div class="form-check">
                        <input class="form-check-input" type="checkbox" :checked="isSelected"
                            :indeterminate="isPartialySelected" @click="clickedSelect">
                    </div>
                </td>
                <td v-if="hasPrimaryViewerIcon" class="td-viewer-icon">
                    <TokenLinkButton v-if="primaryViewerUrl" :linkUrl="primaryViewerUrl"
                        :resources='[{ "Level": "Study", "ID": [study.ID] }]' linkType="icon" iconClass="bi bi-eye-fill"
                        :tokenType="primaryViewerTokenType" :opensInNewTab="true">
                    </TokenLinkButton>
                </td>
                <td v-if="hasPrimaryViewerIconPlaceholder"></td>
                <td v-if="hasPdfReportIcon" class="td-pdf-icon">
                    <TokenLinkButton v-for="pdfReport in pdfReports" :key="pdfReport.id" :linkUrl="pdfReport.url"
                        :resources='[{ "Level": "Study", "ID": [study.ID] }]' linkType="icon"
                        iconClass="bi bi-file-earmark-text" :tokenType="'download-instant-link'" :opensInNewTab="true"
                        :title="pdfReport.title">
                    </TokenLinkButton>
                </td>
                <td v-if="hasPdfReportIconPlaceholder"></td>

                <td v-for="columnTag in uiOptions.StudyListColumns" :key="columnTag" class="cut-text"
                    :class="{ 'text-center': columnTag in ['modalities', 'seriesCount', 'instancesCount', 'seriesAndInstancesCount'] }"
                    @click="expanded = !expanded">
                    <span v-if="columnTag == 'StudyDate'" data-bs-toggle="tooltip" v-bind:title="formattedStudyDate">{{
                        formattedStudyDate }}
                    </span>
                    <span v-else-if="columnTag == 'AccessionNumber'" data-bs-toggle="tooltip"
                        v-bind:title="study.MainDicomTags.AccessionNumber">{{ study.MainDicomTags.AccessionNumber }}
                    </span>
                    <span v-else-if="columnTag == 'PatientID'" data-bs-toggle="tooltip"
                        v-bind:title="study.PatientMainDicomTags.PatientID">{{ study.PatientMainDicomTags.PatientID }}
                    </span>
                    <span v-else-if="columnTag == 'PatientSex'" data-bs-toggle="tooltip"
                        v-bind:title="study.PatientMainDicomTags.PatientSex">{{ study.PatientMainDicomTags.PatientSex }}
                    </span>
                    <span v-else-if="columnTag == 'PatientName'" data-bs-toggle="tooltip"
                        v-bind:title="formattedPatientName">{{ formattedPatientName }}
                    </span>
                    <span v-else-if="columnTag == 'PatientBirthDate'" data-bs-toggle="tooltip"
                        v-bind:title="formattedPatientBirthDate">{{ formattedPatientBirthDate }}
                    </span>
                    <span v-else-if="columnTag == 'StudyDescription'" data-bs-toggle="tooltip"
                        v-bind:title="study.MainDicomTags.StudyDescription">{{ study.MainDicomTags.StudyDescription }}
                    </span>
                    <span v-else-if="columnTag == 'modalities'" data-bs-toggle="tooltip"
                        v-bind:title="modalitiesInStudyForDisplay">{{
                            modalitiesInStudyForDisplay }}
                    </span>
                    <span v-else-if="columnTag == 'seriesCount'" data-bs-toggle="tooltip" v-bind:title="seriesCount">{{
                        seriesCount }}
                    </span>
                    <span v-else-if="columnTag == 'instancesCount'" data-bs-toggle="tooltip"
                        v-bind:title="instancesCount">{{ instancesCount }}
                    </span>
                    <span v-else-if="columnTag == 'seriesAndInstancesCount'" data-bs-toggle="tooltip"
                        v-bind:title="seriesAndInstancesCount">{{ seriesAndInstancesCount }}
                    </span>
                    <span v-else>{{ study.MainDicomTags[columnTag] }}
                    </span>
                </td>
            </tr>
            <tr v-show="showLabels">
                <td></td>
                <td v-if="hasPrimaryViewerColumn"></td>
                <td v-if="hasPdfReportIconColumn"></td>
                <td :colspan="uiOptions.StudyListColumns.length" class="label-row">
                    <span v-for="label in study.Labels" :key="label" class="label badge">{{ label }}</span>
                    <span v-if="!hasLabels">&nbsp;</span>
                </td>
            </tr>
            <tr v-if="expanded" v-show="loaded" 
                :class="{ 'study-details-expanded': expanded }"
                v-bind:id="'study-details-' + this.studyId">
                <td v-if="loaded && expanded" :colspan="colSpanStudyDetails">
                    <StudyDetails :studyId="this.studyId" :studyMainDicomTags="this.study.MainDicomTags"
                        :patientMainDicomTags="this.study.PatientMainDicomTags" :labels="this.study.Labels"
                        @deletedStudy="onDeletedStudy"></StudyDetails>
                </td>
            </tr>
        </tbody>
        <div v-else-if="loaded && isMobileNarrow" class="mobile-resource-card d-flex flex-column gap-1"
            :class="{ 'expanded': expanded, 'selected': isSelected }">
            <div class="resource-card card mb-2" style="cursor: pointer">
                <div class="card-body p-0">
                    <div class="d-flex">
                        <div
                            class="resource-card-icons-small resource-card-icons-left d-flex flex-row justify-content-around align-items-center py-2">
                            <input class="form-check-input" type="checkbox" :checked="isSelected"
                                :indeterminate="isPartialySelected" @click.stop="clickedSelect">
                        </div>
                        <div class="resource-card-info flex-grow-1" @click="expanded = !expanded">
                            <div class="resource-card-line-1">
                                <div class="field-w-50">{{ formattedPatientName }}</div>
                                <div class="field-w-25">{{ study.PatientMainDicomTags.PatientID }}</div>
                                <div class="field-w-25 text-end">{{ formattedPatientBirthDate }}</div>
                            </div>
                            <div v-if="showLabels" class="resource-card-line-labels">
                                <span v-for="label in study.Labels" :key="label" class="label badge">{{ label }}</span>
                                <span v-if="!hasLabels" class="text-muted small">&nbsp;</span>
                            </div>
                            <div class="resource-card-line-2">
                                <div class="field-w-20">{{ formattedStudyDate }}</div>
                                <div class="field-w-20">{{ study.MainDicomTags.AccessionNumber }}</div>
                                <div class="field-w-35">{{ study.MainDicomTags.StudyDescription }}</div>
                                <div class="field-w-10">{{ modalitiesInStudyForDisplay }}</div>
                                <div class="field-w-10 text-end">{{ seriesAndInstancesCount }}</div>
                            </div>
                        </div>
                        <div
                            class="resource-card-icons-small resource-card-icons-right d-flex flex-row justify-content-around align-items-center py-2">
                            <span v-if="hasPrimaryViewerIcon">
                                <TokenLinkButton v-if="primaryViewerUrl" :linkUrl="primaryViewerUrl"
                                    :resources='[{ "Level": "Study", "ID": [study.ID] }]' linkType="icon"
                                    iconClass="bi bi-eye-fill" :tokenType="primaryViewerTokenType"
                                    :opensInNewTab="true">
                                </TokenLinkButton>
                            </span>
                            <span v-if="hasPdfReportIcon">
                                <TokenLinkButton v-for="pdfReport in pdfReports" :key="pdfReport.id"
                                    :linkUrl="pdfReport.url" :resources='[{ "Level": "Study", "ID": [study.ID] }]'
                                    linkType="icon" iconClass="bi bi-file-earmark-text"
                                    :tokenType="'download-instant-link'" :opensInNewTab="true" :title="pdfReport.title">
                                </TokenLinkButton>
                            </span>
                        </div>
                    </div>
                </div>
            </div>
            <div v-if="expanded" class="border-top p-2">
                <StudyDetails :studyId="studyId" :studyMainDicomTags="study.MainDicomTags"
                    :patientMainDicomTags="study.PatientMainDicomTags" :labels="study.Labels"
                    @deletedStudy="onDeletedStudy"></StudyDetails>
            </div>
        </div>
    </div>
</template>

<style lang="scss">
.study-row-collapsed {
    border-top-width: 1px;
    border-color: #ddd;
}

.study-row-expanded {
    background-color: var(--study-details-bg-color);
    font-weight: 700;

    border-top: 3px !important;
    border-style: solid !important;
    border-color: black !important;
}

.study-row-expanded>:first-child {
    border-bottom: 5px !important;
}

.study-row-show-labels {
    border-bottom: 0px !important;
}


.study-table>tbody>tr.study-row-expanded:hover {
    background-color: var(--study-details-bg-color);
    color: red;
}

.study-table>tbody>tr.study-details-expanded:hover {
    background-color: var(--study-details-bg-color);
    color: red;
}

.study-details-expanded {
    background-color: var(--study-details-bg-color);

    border-top: 0px !important;
    border-bottom: 3px !important;
    border-style: solid !important;
    border-color: black !important;
}

.label {
    margin-left: 2px;
    margin-left: 2px;
}

.label-row {
    border-top: 0px !important;
    border-bottom: 0px !important;
}

.td-viewer-icon {
    padding: 0;
    /* to maximize click space for the icon */
}

.td-pdf-icon {
    padding: 0;
    /* to maximize click space for the icon */
}

/* enlarge the tappable area of the quick-action icons to the full parent div:
   each icon span fills its parent, so the viewer icon and the pdf report icon
   split it in two halves when both are present, and the viewer icon takes the
   full width when there is no pdf report icon */
.resource-card .resource-card-icons-right>span {
    padding: 0;
    margin: -0.5rem 0;
    flex: 1 1 0;
    display: flex;
    align-self: stretch;
}
</style>